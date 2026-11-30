#!/usr/bin/env python3
# coding=utf-8

from train import *



def test():
    model.eval()
    with torch.no_grad():
        for inputs, att_mask in test_data_loader:
            inputs, att_mask = inputs.to(device), att_mask.to(device)

            outputs = model(inputs, att_mask)  # shape: [bs, sql, n_tags]
            outputs = outputs.view(-1, outputs.shape[-1])  # [bs*sql, n_tags]
            _, predictions = torch.max(outputs, 1)

            shuchu=log_predictions(inputs, None, predictions, 'test', is_test=True, corpus_=corpus)
            
    return shuchu



parser = argparse.ArgumentParser(description='NLP NER Project')

# === default args
_bs = 4 if 'Windows' in platform.platform() else 32
_cuda = '1' if socket.gethostname() == 'dell-PowerEdge-T640' else '0'

parser.add_argument('-e', '--epochs', type=int, default=15, help='number of training epochs')
parser.add_argument('-b', '--batch_size', type=int, default=_bs, help='batch size')
parser.add_argument('-l', '--lr', type=float, default=3e-5, help='learning rate')
parser.add_argument('-s', '--step', type=int, default=0, help='lr schedule step, set 0 to disable')
# parser.add_argument('-c', '--cuda', type=str, default=_cuda, help='cuda visible device id')
parser.add_argument('-m', '--model', type=str, default='./models/bert-base-chinese', help='cuda visible device id')
parser.add_argument('-v', '--verbose', type=int, default=2, help='verbose level, >0 means True')
parser.add_argument('-r', '--resume', action='store_true', help='resume training')
parser.add_argument('--sql', type=int, default=125, help='sequence length')
parser.add_argument('--report', action='store_true', help='report model and exit')
# parser.add_argument('--fp32', type=int, default=1, help="FP16 acceleration, use 0/1 for false/true")
# Requires pytorch>=1.6 to use fp 16 acceleration (https://pytorch.org/docs/stable/notes/amp_examples.html)


args= parser.parse_args(args=[])

# device = torch.device('cpu' if 'Windows' in platform.platform() else 'cuda:0')
device = torch.device('cpu')
batch_size = args.batch_size
sql = args.sql
n_label = 15
full_finetuning = True
show_progressbar = False
log(f'\n-[{datetime.now().isoformat()}]==================== \n-Args {str(args)[9:]}')

test_data_loader, corpus = get_test_data_loader(r'../data/xiaofang', batch_size, sql)

model: nn.Module
model = BertZhTokenClassifier_(n_label, p_drop=0.1)
model.to(device)
model.load_state_dict(torch.load('D:\\auto-rule-transform-main\\src\\models\\_BertZh1_best.pth'))

log(f'===== Inference =====')
start_time = time.time()
clear_prediction_logs(is_test=True)



log('\n#Time cost: ' + get_elapsed_time(start_time))
import re
